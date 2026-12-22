$(document).ready(function() {
  function fetch(page, sortType, galleryType) {
    const url = $('body').data('url');
    const ajaxUrl = new URL(`${url}/user/${galleryType}/fetch`);

    ajaxUrl.searchParams.append('page', page);
    ajaxUrl.searchParams.append('sortType', sortType);

    // console.log(ajaxUrl.href);
    $.ajax({
      url: ajaxUrl.href,
      success: function(data) {
        $('.data-container').html('');
        $('.data-container').html(data);
      }
    });
  }

  $("input[name='sort']").change(function() {
    var sortType = $(this).val();

    $('#sort-type').val(sortType);
    var page = $('#page').val();
    const galleryType = $('#gallery-type').val();
    
    fetch(page, sortType, galleryType);
  });

  $(document).on('click', '.pagination a', function(event) {
    event.preventDefault();

    var page = $(this).attr('href').split('page=')[1];
    $('#page').val(page);
    const sortType = $('#sort-type').val();
    const galleryType = $('#gallery-type').val();
    
    fetch(page, sortType, galleryType);
  });
});