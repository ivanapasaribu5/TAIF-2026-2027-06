@extends('master')

@section('title')
  <title>DiTenun WebApp - Registrasi</title>
@endsection

@section('head-script')
  {{-- <link href="css/plugins/iCheck/custom.css" rel="stylesheet">     --}}
@endsection

@section('style')
  <style>
    @media (min-width: 767px) {
      .navbar {
        padding: .5rem 5rem
      }
      .middle-box {
        max-width: 500px;
      }
    }
    @media (max-width: 375px) {
      .regis-btn {
        display:none !important;
      }
    }
    .nav-item, .nav-item:last-child {
      font-size: 18px;
      background: none;
    }
    @media (max-width: 768px) {
      .nav.custom-menu {
        display: none;
      }
    }
  </style>
@endsection

@section('content')
@include('auth.nav_bar')
<div class="middle-box text-center animated fadeInDown pb-5">
  <div class="p-5 mb-3 bg-light rounded">
    <h3>Buat Akun Baru</h3>
    <p>Daftarkan akun untuk menggunakan Aplikasi DiTenun.</p>
    <form class="m-t" id="signup_form" role="form" method="POST" action="{{ route('register') }}">
      @csrf
      <div class="form-group">
        <input type="email" name="email" class="form-control" placeholder="Email" required="">
      </div>
      <div class="form-group">
        <input type="text" name="name" class="form-control" placeholder="Nama Depan" required="">
      </div>
      <div class="form-group">
        <input type="text" name="last_name" class="form-control" placeholder="Nama Belakang" required="">
      </div>
      <div class="form-group">
        <input type="password" id="password" name="password" class="form-control" placeholder="Password" required="">
      </div>
      <div class="form-group">
        <input type="password" name="password_confirmation" class="form-control" placeholder="Konfirmasi Password" required="">
      </div>
      <div class="row">
        <div class="col-sm-6">
          <div class="form-group">
          <select name="province" id="province" class="form-control">
            <option value="">-- Pilih Provinsi --</option>
            @foreach ($provinces as $province)
            <option value="{{ $province['name'] }}" data-id="{{ $province['id'] }}">{{ $province['name']}}</option>    
            @endforeach
          </select>
          </div>
        </div>
        <div class="col-sm-6">
          <div class="form-group">
          <select name="city" id="city" class="form-control">
            <option value="">-- Pilih Kota --</option>
          </select>
          </div>
        </div>
      </div>
      <div class="row" style="margin-bottom: 20px">
        <div class="col-sm-12">
          <div class="form-group">
            <label for="job">Daftar sebagai</label>
          </div>
        </div>
        <div class="d-flex w-100">
          <div class="custom-radio-container">
            <label class="custom-radio">
              <input type="radio" name="job" value="Penenun">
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
              <input type="radio" name="job" value="Designer">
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
              <input type="radio" name="job" value="Lainnya">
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
      {{-- <div class="form-group">
          <div class="checkbox i-checks"><label> <input type="checkbox"><i></i> Agree the terms and policy </label></div>
      </div> --}}
      <button type="submit" class="btn btn-primary block full-width m-b">Buat Akun</button>

      <p class="text-muted text-center"><small>Sudah punya akun?</small></p>
      <a class="btn btn-sm btn-white btn-block" href="{{ route('login') }}">Masuk</a>
    </form>
    <p class="m-t"> <small>DiTenun WebApp &copy; 2020</small> </p>
  </div>
</div>
@endsection

@section('script')
  <!-- iCheck -->
  <script src="https://cdnjs.cloudflare.com/ajax/libs/jquery-validate/1.19.2/jquery.validate.min.js"></script>
  <script src="{{ asset('theme/inspinia/js/plugins/iCheck/icheck.min.js') }}"></script>
  <script>
    $(document).ready(function(){
      $('.i-checks').iCheck({
        checkboxClass: 'icheckbox_square-green',
        radioClass: 'iradio_square-green',
      });
      $('body').addClass('auth-bg');
      $('#signup_form').validate({
        rules: {
          email: {
            required: true,
            email: true
          },
          name: "required",
          last_name: "required",
          password: "required",
          password_confirmation: {
            required: true,
            equalTo: "#password"
          },
          province: "required",
          city: "required",
          job: "required"
        }
      });
    });
  </script>
  <script>
    $('#province').change(function() {
      let stateId = $(this).find(':selected').data('id');
      let url = new URL(`https://www.emsifa.com/api-wilayah-indonesia/api/regencies/${stateId}.json`);
      
      url.searchParams.append('id_provinsi', stateId);
  
      $.ajax({
        url    : url,
        success: function(data) {
          $('#city').empty();
          $('#city').append('<option value="">-- Pilih Kota --</option>');
          $.each(data, function(key, val) {
            $('#city').append('<option value="' + val['name'] + '">' + val['name'] + '</option>');
            // console.log(val);
          });
        }
      });
    });
  </script>
@endsection
