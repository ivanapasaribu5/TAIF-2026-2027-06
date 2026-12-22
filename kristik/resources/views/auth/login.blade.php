@extends('master')

@section('title')
  <title>DiTenun WebApp - Login</title>
@endsection

@section('style')
    <style>
      @media (min-width: 767px) {
        .navbar {
          padding: .5rem 5rem
        }
      }
      @media (max-width: 375px) {
        .login-btn {
          display: none !important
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
  <div class="p-5 bg-light rounded">
    <h3>Selamat Datang di DiTenun WebApp</h3>
    <p>Masuk ke akun DiTenun.</p>
    <form class="m-t" role="form" method="POST" action="{{ route('login') }}">
      @csrf
      <div class="form-group">
        <input type="email" name="email" class="form-control" placeholder="Email" required>
      </div>
      <div class="form-group">
        <input type="password" name="password" class="form-control" placeholder="Password" required>
      </div>
      <div style="margin-bottom: 20px">
        <button type="submit" class="btn btn-primary full-width block m-b" style="margin: auto">Masuk</button>
      </div>

      <a href="{{ route('password.update') }}"><small>Lupa Password?</small></a>
      <p class="text-muted text-center"><small>Belum mempunyai akun?</small></p>
      <a class="btn btn-sm btn-white btn-block" href="{{ route('register') }}">Buat akun.</a>
    </form>
    <p class="m-t"> <small>DiTenun WebApp &copy; 2020</small> </p>
  </div>
</div>
  
@endsection

@section('script')
  <script>
    $(document).ready(function() {
      $('body').addClass('auth-bg');
    });
  </script>
@endsection
