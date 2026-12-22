@extends('master')

@section('title')
  <title>DiTenun WebApp - Pengaturan</title>
@endsection

@section('head-script')
  <link href="{{ asset('theme/inspinia/css/plugins/iCheck/custom.css') }}" rel="stylesheet">
@endsection

@section('content')
<div class="d-flex">
  @include('layout.sidebar')
  
  <div id="page-wrapper" class="gray-bg">
    @include('layout.nav')
    <div class="row wrapper border-bottom white-bg page-heading">
      <div class="col-lg-9">
        <h2>Pengaturan</h2>
        <ol class="breadcrumb">
          <li class="breadcrumb-item">
            <a href="{{ Auth::user()->hasRole('user') ? route('user.index') : route('admin.index')}}">Dashboard</a>
          </li>
          <li class="breadcrumb-item active">
            <strong>Pengaturan</strong>
          </li>
        </ol>
      </div>
    </div>
    <div class="wrapper wrapper-content animated fadeInRight">
      <div class="row" style="display: flex; justify-content: center;">
        <div class="col col-lg-6">
          <div class="ibox">
            <div class="ibox-title">
              <h5>Pengaturan Akun</h5>
            </div>
            <div class="ibox-content">
              <div class="row">
                <div class="col-sm-12">
                  @if (Auth::user()->hasRole('user'))
                  <form action="{{ route('user.update') }}" role="form" method="POST">
                  @else
                  <form action="{{ route('admin.update') }}" role="form" method="POST">
                  @endif
                    @csrf
                    <div class="form-group">
                      <label for="email">Email</label>
                      <input type="email" name="email" class="form-control" value="{{ $data->email }}">
                    </div>
                    <div class="row">
                      <div class="col-sm-6">
                        <div class="form-group">
                          <label for="first_name">Nama Depan</label>
                          <input type="text" class="form-control" name="first_name" value="{{ $data->name }}">
                        </div>
                      </div>
                      <div class="col-sm-6">
                        <div class="form-group">
                          <label for="city">Nama Belakang</label>
                          <input type="text" class="form-control" name="last_name" value="{{ $data->last_name }}">
                        </div>
                      </div>
                    </div>
                    <div class="form-group">
                      <label for="password">Password - <small><i>Isi ketika ingin mengganti password.</i></small></label>
                      <input type="password" name="password" class="form-control">
                    </div>

                    @if (Auth::user()->hasRole('user'))
                    <div class="row">
                      <div class="col-sm-6">
                        <div class="form-group">
                          <label for="province">Provinsi</label>
                          <select name="province" id="province" class="form-control">
                            <option value="">-- Pilih Provinsi --</option>
                            @foreach ($provinces as $province)
                            <option value="{{ $province['name'] }}" data-id="{{ $province['id'] }}" {{is_null($data->address) ? '' : ($data->address->province == $province['name'] ? 'selected' : '')}}>{{ $province['name']}}</option>    
                            @endforeach
                          </select>
                        </div>
                      </div>
                      <div class="col-sm-6">
                        <div class="form-group">
                          <label for="city">Kota</label>
                          <select name="city" id="city" class="form-control">
                            <option value="">-- Pilih Kota --</option>
                          </select>
                        </div>
                      </div>
                    </div>
                    <div class="row" style="margin-bottom: 20px">
                      <div class="col-sm-12">
                        <div class="form-group">
                          <label for="job">Pekerjaan</label>
                        </div>
                      </div>
                      <div class="d-flex w-100">
                        <div class="custom-radio-container">
                          <label class="custom-radio">
                            <input type="radio" name="job" value="Penenun" {{$data->job == 'Penenun' ? 'checked' : ''}}>
                            <span class="custom-radio-btn"><i class="las la-check"></i>
                              <div class="job-icon">
                                <img src="{{ asset('img/misc/penenun.svg') }}" alt="">
                                <h5>Penenun</h5>
                              </div>
                            </span>
                          </label>
                        </div>
                        <div class="custom-radio-container">
                          <label class="custom-radio">
                            <input type="radio" name="job" value="Designer" {{$data->job == 'Designer' ? 'checked' : ''}}>
                            <span class="custom-radio-btn"><i class="las la-check"></i>
                              <div class="job-icon">
                                <img src="{{ asset('img/misc/desainer.svg') }}" alt="">
                                <h5>Designer</h5>
                              </div>
                            </span>
                          </label>
                        </div>
                        <div class="custom-radio-container">
                          <label class="custom-radio">
                            <input type="radio" name="job" value="Lainnya" {{$data->job == 'Lainnya' ? 'checked' : ''}}>
                            <span class="custom-radio-btn"><i class="las la-check"></i>
                              <div class="job-icon">
                                <img src="{{ asset('img/misc/lainnya.svg') }}" alt="">
                                <h5>Lainnya</h5>
                              </div>
                            </span>
                          </label>
                        </div>
                      </div>
                    </div>
                    @endif
                    <div class="text-center">
                      <button class="btn btn-primary" type="submit">Simpan</button>
                    </div>
                  </form>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</div>
@endsection

@section('script')
<!-- iCheck -->
<script src="{{ asset('theme/inspinia/js/plugins/iCheck/icheck.min.js') }}"></script>
<script>
  $(document).ready(function () {
      $('.i-checks').iCheck({
          checkboxClass: 'icheckbox_square-green',
          radioClass: 'iradio_square-green',
      });
  });
</script>

@if (Auth::user()->hasRole('user'))
<script>
  $('#province').change(function() {
    let stateId = $(this).find(':selected').data('id');
    let url = new URL(`https://www.emsifa.com/api-wilayah-indonesia/api/regencies/${stateId}.json`);
    
    url.searchParams.append('id_provinsi', stateId);

    getCity(url);
  });

  $(document).ready(function() {
    let province = $('#province').find(':selected').data('id');
    let url = new URL(`https://www.emsifa.com/api-wilayah-indonesia/api/regencies/${province}.json`);

    if (typeof province !== 'undefined') {
      var selectedCity = @json($data->address->city);
    }
    
    url.searchParams.append('id_provinsi', province);
    
    getCity(url, selectedCity);
    // console.log(selectedCity);
    
  });
  
  getCity = (url, city) => {
    $.ajax({
      url    : url,
      success: function(data) {
        $('#city').empty();
        $('#city').append('<option value="">-- Pilih Kota --</option>');
        $.each(data, function(key, val) {
            $('#city').append(`<option value="${val['name']}"> ${val['name']} </option>`);
        });
        $('#city').val(city);
      }
    });
  }
</script>
@endif
@endsection